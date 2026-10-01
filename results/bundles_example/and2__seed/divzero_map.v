(* techmap_celltype = "$div $mod $divfloor $modfloor" *)
module _rsv_divzero (A, B, Y);
  parameter A_SIGNED = 0, B_SIGNED = 0, A_WIDTH = 1, B_WIDTH = 1, Y_WIDTH = 1;
  parameter _TECHMAP_CELLTYPE_ = "";
  input [A_WIDTH-1:0] A;
  input [B_WIDTH-1:0] B;
  output [Y_WIDTH-1:0] Y;
  wire [Y_WIDTH-1:0] q;
  generate
    if (_TECHMAP_CELLTYPE_ == "$div") \$__rsv_div #(.A_SIGNED(A_SIGNED), .B_SIGNED(B_SIGNED),
      .A_WIDTH(A_WIDTH), .B_WIDTH(B_WIDTH), .Y_WIDTH(Y_WIDTH)) op (.A(A), .B(B), .Y(q));
    if (_TECHMAP_CELLTYPE_ == "$mod") \$__rsv_mod #(.A_SIGNED(A_SIGNED), .B_SIGNED(B_SIGNED),
      .A_WIDTH(A_WIDTH), .B_WIDTH(B_WIDTH), .Y_WIDTH(Y_WIDTH)) op (.A(A), .B(B), .Y(q));
    if (_TECHMAP_CELLTYPE_ == "$divfloor") \$__rsv_divfloor #(.A_SIGNED(A_SIGNED), .B_SIGNED(B_SIGNED),
      .A_WIDTH(A_WIDTH), .B_WIDTH(B_WIDTH), .Y_WIDTH(Y_WIDTH)) op (.A(A), .B(B), .Y(q));
    if (_TECHMAP_CELLTYPE_ == "$modfloor") \$__rsv_modfloor #(.A_SIGNED(A_SIGNED), .B_SIGNED(B_SIGNED),
      .A_WIDTH(A_WIDTH), .B_WIDTH(B_WIDTH), .Y_WIDTH(Y_WIDTH)) op (.A(A), .B(B), .Y(q));
  endgenerate
  assign Y = B == 0 ? {Y_WIDTH{1'bx}} : q;
endmodule
