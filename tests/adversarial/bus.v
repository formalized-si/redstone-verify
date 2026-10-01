module busy(input a, output [1:0] y);
  assign y = {a, ~a};
endmodule
